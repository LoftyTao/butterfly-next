/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "solarLoadMapModel.H"
#include "Time.H"
#include "scalarList.H"

Foam::solvers::solarLoadMapModel::solarLoadMapModel(const fvMesh& mesh)
:
    mesh_(mesh),
    cells_(),
    powers_(),
    patchIds_(),
    patchFluxes_(),
    totalFlux_(0),
    totalPower_(0),
    active_(false),
    sourceLogged_(false)
{
    read();
}


Foam::solvers::solarLoadMapModel::~solarLoadMapModel()
{}


void Foam::solvers::solarLoadMapModel::read()
{
    IOobject io
    (
        "solarLoadProperties",
        mesh_.time().constant(),
        mesh_,
        IOobject::READ_IF_PRESENT,
        IOobject::NO_WRITE,
        false
    );

    if (!io.headerOk())
    {
        Info<< "solarLoadModel not active: solarLoadProperties not found"
            << endl;
        return;
    }

    IOdictionary dict(io);
    const word modelType =
        dict.lookupOrDefault<word>("solarLoadModel", "none");

    if (modelType == "none")
    {
        Info<< "Selecting solarLoadModel none" << endl;
        return;
    }

    if (modelType != "metadata")
    {
        FatalErrorInFunction
            << "Unknown solarLoadModel type " << modelType << nl << nl
            << "Valid solarLoadModel types are: none metadata"
            << exit(FatalError);
    }

    const label mappingCount =
        dict.found("loads")
      ? countPatchMappings(dict.subDict("loads"))
      : 0;

    active_ = mappingCount > 0;

    Info<< "Selecting solarLoadModel " << modelType
        << " with " << mappingCount << " patch mapping(s)"
        << ", total shortwave flux " << totalFlux_ << " W/m2"
        << ", total solar power " << totalPower_ << " W" << endl;
}


void Foam::solvers::solarLoadMapModel::addSup(fvScalarMatrix& eqn) const
{
    if (!active_)
    {
        return;
    }

    if (!sourceLogged_)
    {
        Info<< "Applying solarLoadModel energy source with total power "
            << totalPower_ << " W" << endl;
        sourceLogged_ = true;
    }

    scalarField& eqnSource = eqn.source();
    forAll(cells_, i)
    {
        eqnSource[cells_[i]] += powers_[i];
    }
}


Foam::scalar Foam::solvers::solarLoadMapModel::patchFlux
(
    const label patchi
) const
{
    scalar flux = 0;
    forAll(patchIds_, i)
    {
        if (patchIds_[i] == patchi)
        {
            flux += patchFluxes_[i];
        }
    }
    return flux;
}


Foam::label Foam::solvers::solarLoadMapModel::countPatchMappings
(
    const dictionary& loadsDict
)
{
    label count = 0;
    const wordList loadNames(loadsDict.toc());

    forAll(loadNames, loadi)
    {
        const dictionary& loadDict = loadsDict.subDict(loadNames[loadi]);
        const wordList patchNames(loadDict.lookup("patches"));
        const scalarList values(loadDict.lookup("values"));
        const string units =
            loadDict.lookupOrDefault<string>("units", "W/m2");

        if (units != "W/m2")
        {
            FatalErrorInFunction
                << "solarLoadProperties load " << loadNames[loadi]
                << " uses unsupported units " << units
                << ". Valid solarLoadMap units are: W/m2"
                << exit(FatalError);
        }

        if (values.empty())
        {
            FatalErrorInFunction
                << "solarLoadProperties load " << loadNames[loadi]
                << " must include at least one value"
                << exit(FatalError);
        }

        if (values.size() != 1 && values.size() != patchNames.size())
        {
            FatalErrorInFunction
                << "solarLoadProperties load " << loadNames[loadi]
                << " must provide one value or one value per patch"
                << exit(FatalError);
        }

        forAll(patchNames, patchi)
        {
            const scalar value =
                values.size() == 1 ? values[0] : values[patchi];

            if (value < 0)
            {
                FatalErrorInFunction
                    << "solarLoadProperties load " << loadNames[loadi]
                    << " has a negative value " << value
                    << exit(FatalError);
            }

            const label boundaryPatchi =
                mesh_.boundaryMesh().findIndex(patchNames[patchi]);

            if (boundaryPatchi == -1)
            {
                FatalErrorInFunction
                    << "solarLoadProperties references missing patch "
                    << patchNames[patchi] << " for load "
                    << loadNames[loadi]
                    << exit(FatalError);
            }

            const fvPatch& patch = mesh_.boundary()[boundaryPatchi];
            const scalarField& faceAreas = patch.magSf();
            const labelUList& faceCells = patch.faceCells();

            patchIds_.append(boundaryPatchi);
            patchFluxes_.append(value);

            forAll(faceCells, facei)
            {
                cells_.append(faceCells[facei]);
                powers_.append(value*faceAreas[facei]);
                totalPower_ += value*faceAreas[facei];
            }

            ++count;
            totalFlux_ += value;
        }
    }

    return count;
}


// ************************************************************************* //
