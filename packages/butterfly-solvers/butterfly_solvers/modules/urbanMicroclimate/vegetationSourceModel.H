/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
-------------------------------------------------------------------------------
License
    This file is part of Butterfly Solver.

    Butterfly Solver is free software: you can redistribute it and/or modify it
    under the terms of the GNU General Public License as published by the Free
    Software Foundation, either version 3 of the License, or (at your option)
    any later version.

Class
    Foam::solvers::vegetationSourceModel

Description
    Runtime vegetation drag, heat, and moisture sources for Butterfly UMCF cases.

SourceFiles
    vegetationSourceModel.C

\*---------------------------------------------------------------------------*/

#ifndef vegetationSourceModel_H
#define vegetationSourceModel_H

#include "DynamicList.H"
#include "IOdictionary.H"
#include "Switch.H"
#include "fvMatrix.H"
#include "volFields.H"

namespace Foam
{
namespace solvers
{

class solarLoadMapModel;

class vegetationSourceModel
{
    // Private Data

        //- Mesh that owns the vegetation patches
        const fvMesh& mesh_;

        //- Boundary patch indices receiving vegetation source terms
        DynamicList<label> patchIds_;

        //- Canopy height per patch mapping [m]
        DynamicList<scalar> heights_;

        //- Leaf area index per patch mapping [-]
        DynamicList<scalar> leafAreaIndices_;

        //- Canopy moisture availability per patch mapping [-]
        DynamicList<scalar> moistureAvailabilities_;

        //- Owner cells receiving heat and moisture source terms
        DynamicList<label> cells_;

        //- Sensible plus latent heat source power per cell [W]
        DynamicList<scalar> heatPowers_;

        //- Water-vapour mass source per cell [kg/s]
        DynamicList<scalar> moistureMassFlows_;

        //- Total heat source power [W]
        scalar totalHeatPower_;

        //- Total water-vapour source [kg/s]
        scalar totalMoistureMassFlow_;

        //- True when vegetation source terms are active
        Switch active_;

        //- True after the source log has been written
        mutable bool sourceLogged_;


    // Private Member Functions

        //- Read vegetationProperties and validate source mappings
        void read();

        //- Saturation vapour pressure [Pa] from temperature [K]
        scalar saturationVapourPressure(const scalar T) const;

        //- Return canopy drag coefficient field [kg/m3/s]
        tmp<volScalarField> dragCoefficient
        (
            const volScalarField& rho,
            const volVectorField& U
        ) const;


public:

    // Constructors

        //- Construct from mesh and constant/vegetationProperties
        vegetationSourceModel(const fvMesh& mesh);

        //- Disallow default bitwise copy construction
        vegetationSourceModel(const vegetationSourceModel&) = delete;


    //- Destructor
    ~vegetationSourceModel();


    // Member Functions

        //- Recalculate heat and moisture sources from current flow fields
        void correct
        (
            const volScalarField& T,
            const volScalarField& w,
            const volVectorField& U,
            const solarLoadMapModel& solarLoadMap
        );

        //- Add vegetation drag source terms to the momentum equation
        void addMomentumSup
        (
            fvVectorMatrix& eqn,
            const volScalarField& rho,
            const volVectorField& U
        ) const;

        //- Add vegetation heat source terms to the energy equation
        void addEnergySup(fvScalarMatrix& eqn) const;

        //- Add vegetation water-vapour source terms to the moisture equation
        void addMoistureSup(fvScalarMatrix& eqn) const;


    // Member Operators

        //- Disallow default bitwise assignment
        void operator=(const vegetationSourceModel&) = delete;
};

} // End namespace solvers
} // End namespace Foam

#endif

// ************************************************************************* //
