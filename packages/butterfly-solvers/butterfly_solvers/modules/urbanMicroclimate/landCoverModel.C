/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "landCoverModel.H"
#include "Time.H"

Foam::solvers::landCoverModel::landCoverModel(const fvMesh& mesh)
:
    mesh_(mesh)
{
    readModel("grassProperties", "grassCoverModel");
    readModel("soilMaterialProperties", "soilMaterialModel");
}


Foam::solvers::landCoverModel::~landCoverModel()
{}


void Foam::solvers::landCoverModel::readModel
(
    const word& dictName,
    const word& modelEntryName
) const
{
    IOobject io
    (
        dictName,
        mesh_.time().constant(),
        mesh_,
        IOobject::READ_IF_PRESENT,
        IOobject::NO_WRITE,
        false
    );

    if (!io.headerOk())
    {
        Info<< modelEntryName << " not active: "
            << dictName << " not found" << endl;
        return;
    }

    IOdictionary dict(io);
    const word modelType =
        dict.lookupOrDefault<word>(modelEntryName, "none");

    if (modelType == "none")
    {
        Info<< "Selecting " << modelEntryName << " none" << endl;
        return;
    }

    if (modelType != "metadata")
    {
        FatalErrorInFunction
            << "Unknown " << modelEntryName << " type "
            << modelType << nl << nl
            << "Valid " << modelEntryName << " types are: none metadata"
            << exit(FatalError);
    }

    const label mappingCount =
        dict.found("features")
      ? countPatchMappings(dict.subDict("features"), dictName)
      : 0;

    Info<< "Selecting " << modelEntryName << " " << modelType
        << " with " << mappingCount << " patch mapping(s)" << endl;
}


Foam::label Foam::solvers::landCoverModel::countPatchMappings
(
    const dictionary& featuresDict,
    const word& dictName
) const
{
    label count = 0;
    const wordList featureNames(featuresDict.toc());

    forAll(featureNames, featurei)
    {
        const dictionary& featureDict =
            featuresDict.subDict(featureNames[featurei]);
        const wordList patchNames(featureDict.lookup("patches"));

        forAll(patchNames, patchi)
        {
            const label boundaryPatchi =
                mesh_.boundaryMesh().findIndex(patchNames[patchi]);

            if (boundaryPatchi == -1)
            {
                FatalErrorInFunction
                    << dictName << " references missing patch "
                    << patchNames[patchi] << " for feature "
                    << featureNames[featurei]
                    << exit(FatalError);
            }

            ++count;
        }
    }

    return count;
}


// ************************************************************************* //
